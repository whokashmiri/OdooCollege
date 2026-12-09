Model? Is a python class which represent a table of the data which will stored In DB.
Types -
===Standard - Stores data Permanently supports orm features (CRUD models.Model)
===Transient - No permanent Storage , Used to create Wizards(an inter-active dialog boxes) , data will be available when wizard is ready (models.Transient)
===Abstract - Acts a blue prints , designed to inherit fields and methods from other modules (models.AbstractModel)

Menu ? is a navigation element that organizes and groups the actions, pages, or data views available to users in the application
Types -
===Main Menu -Top level Menu, Displays Primary Modules (CRM, Inventory, Sales etc)
===Sub Menu -Secondary menu, Displays Tabs of a main menu, (in Sales , we have tabs Like Orders To invoice , products , reporting etc )
===Action Menu - Menu When A sub menu is clicked (in sales main menu we have Sub Menu Like Orders when user click on the Orders Action menu are visible)

Action ? are predefined operations , that tells us what will happen when a user interacts with UI Elements (Button , Tab , Wizard ,etc)
Types -
=== Window Actions (ir.actions.act_window) , Used to Open a View (Form View , Kanban view etc)
=== Server Actions (ir.actions.server) Used for calling methods,
=== Report Actions (ir.actions.report) Used to generate reports (csv , pdf , etc)
=== URL Actions (ir.actions.act_url) Used to Redirect to a external URL
=== Client Action(ir.actions.client) Used to Manage JS in Client UI
===Scheduled Action(ir.cron) Used To automate task without human intervention
(Actions linked to sub menus not main menus)

Security File (xml , csv) ? defines Access Control Rules and record Rules for Different User groups
Types of Files -
===Access Control List (ACL) files(ir.model.access.csv) Defines CRUD (USED BASED - Controlling model-level operations)
=== Record Rule Files (security.xml) Defines Domain based Restrictions (RECORD BASED - Controlling access to individual records)

Fields - are used to store data on the model
Types -
===Simple fields - Used to store simple fields (text num date bool etc)
===Relational fields - define the relationships between different models or objects within Odoo.(Many2one, One2many, and Many2many)
===Functional Types - dynamic fields that are not stored in the database. Instead, they are computed in real-time

- Props of a field
  invisible - used to hide a element
  label - name of field
  help - give us tool tip
  readonly , required , placeholder etc

  Image field and Binary field ?
  ===Image field (image_1920, image_512, image_1024,image_128) - is designed to store and display images(image_1920 = fields.image(string = "image")) (png)
  === Binary field - used to store binary data (layout_background_image = fields.Binary("image")) (size of image , doc etc)

Form Attributes ? They control the behavior of a form
===Create (1,0) Based of the value New button will visible or hidden
===Edit (1,0) Based of the value user can edit the record
===Delete (1,0) Based of the value user can Delete (delete Record)
===Group - used for showing and hiding parts of a form

**init**.py in root?
import python package belonging the module

XML not listed in data?
Installation or upgrade fails

"ir.module.module" ?
Access Odoo's native model responsible for managing addon information

\_inherit - Extending existing Odoo models using (\_inherit)
res.groups - Creating application security roles

Older Odoo versions commonly used category_id directly on res.groups. Odoo 19 introduces the res.groups.privilege model and connects security groups through privilege_id

ref resolves an external identifier to its corresponding database record

What is Command.link()?
<field name="implied_ids"eval="[Command.link(ref('group_collaboration_user'))]"/>
This adds an existing record to a relational field.
In this example, we are linking the Collaboration User group to another group's implied groups.
The eval attribute tells Odoo to evaluate the supplied expression during XML loading.

Common Odoo relational commands ?
Command Purpose -
Command.create(values) Create and link a new record
Command.update(id, values) Update a related record
Command.link(id) Link an existing record
Command.unlink(id) Remove a relationship
Command.clear() Remove all relationships
Command.set(ids) Replace the current relationships
Command.delete(id) Delete the related record

implied_ids
A Many2many field that stores the groups directly inherited by a group.
all_implied_ids
A computed field that contains all inherited groups recursively.

inherit_id in views ?
<field name="inherit_id" ref="base.view_company_form"/>
base.view_company_form is the parent view.
Your custom view extends that existing company form.
You can add, modify, or remove parts of the parent view using XPath.
Instead of creating an entirely new company form, you extend Odoo's existing form and add your own fields or pages.
Remember:

- inherit_id = Which view should I extend?
- xpath = Where and how should I modify that view?

(\_) Makes messages available for translation
We use \_() around user-facing error messages so the application can support translations, including Arabic, later.

Attribute Explanation
\_name = Registers a new ORM model
\_description=Defines its human-readable description
\_rec_name =Uses the administrator's user record for display
\_order Orders= results by company ID and then user ID
\_check_company_auto =Enables automatic company consistency checking

Why check_company=True?
Odoo's company consistency check has special handling for relationships to res.users: it checks the linked user's allowed companies rather than requiring that their default company match the business record's company.

ir.rule is Odoo's native model for record-level security rules.
Unlike an ACL, it contains a domain that identifies the records a user may access.

ensure_one() is an Odoo method that ensures your method is working with exactly one record, not zero or multiple records.

@api.onchange decorator allows Odoo to execute a method when a field changes in the form interface.

Calling super() allows Odoo to initialize the existing defaults before we customize them.

@api.model decorator indicates that the method operates at the model level and does not require an existing company record.

@api.depends() identifies record fields that influence the result.

@api.depends_context() identifies relevant execution context values.

filtered() method returns records satisfying a Python condition.

TransactionCase?
it Allows us to test database backed application behavior within controlled transactions

@classmethod
def setUpClass(cls):
super().setUpClass()
This method creates the initial test data for each concrete test class.

Why store=True?
Ordinary related fields can calculate their values when requested.
With store=True, Odoo maintains the related value in the database, making it available for efficient searching, grouping, indexing and record-rule filtering.

Explain all authorization and lifecycle methods
Method ======================Responsibility
\_check_project_dates()========Validate chronological date relationships
create()==================== Block direct ordinary-user workspace creation
\_check_project_manager_authority()= Verify original caller, record access and project-specific authority
\_check_workspace_editable() =Prevent edits to archived, terminal or disabled-company projects
write()===================Restrict direct changes to approved content fields
\_transition_state() =====Validate and perform lifecycle transitions
action_plan() =========Move an eligible draft project to Planning
action_start()========== Activate an eligible project
action_hold()===== Put an active project On Hold
action_resume()=== Return an eligible project to Active
action_complete()===Complete an active project and record its completion date
action_cancel() === Cancel a project from a permitted state
\_check_archive_authority()=== Verify Platform Owner archive authority
action_archive()====Archive a completed or cancelled project
action_unarchive()=== Restore an archived project without changing its business state
unlink()=== Prohibit project deletion

Explain the relational any! domain operator
This is an important new Odoo ORM concept.
Odoo 19 supports the any operator for matching relational records against a nested domain. The any! variation bypasses the related model's access checks while evaluating that relationship
